FROM python:3.11-slim

RUN apt-get update && apt-get install -y \
      wget \
      flex \
      bison \
      build-essential \
      libssl-dev \
      libgmp-dev \
      python3-dev \
      git \
      bash \
    && rm -rf /var/lib/apt/lists/*

# 3) Build & install Stanford PBC (v0.5.14)
WORKDIR /tmp
RUN wget http://crypto.stanford.edu/pbc/files/pbc-0.5.14.tar.gz \
 && tar xf pbc-0.5.14.tar.gz \
 && cd pbc-0.5.14 \
 && ./configure --prefix=/usr/local \
 && make \
 && make install \
 && ldconfig

# 4) Clone, patch & build Charm-Crypto for Python3
RUN git clone https://github.com/JHUISI/charm.git /tmp/charm \
 && cd /tmp/charm \
 # patch the old HTTP URL to HTTPS so configure can fetch distribute
 && sed -i \
      's|http://pypi.python.org/packages/source/d/distribute/distribute-0.6.24.tar.gz|https://files.pythonhosted.org/packages/source/d/distribute/distribute-0.6.24.tar.gz|' \
      distribute_setup.py \
 && bash configure.sh \
 && make \
 && make install \
 && ldconfig

# 5) Install Python bindings for Charm
RUN pip install --upgrade pip setuptools wheel \
 && pip install charm-crypto

# Set working directory
WORKDIR /app

# Install dependencies
COPY requirements.txt requirements.txt
RUN pip install --upgrade pip setuptools wheel \
 && pip install -r requirements.txt

# Copy the project files
COPY . /app

RUN python generate_params.py

RUN apt-get update && apt-get install -y nodejs npm
RUN npm install -g circom
RUN npm install -g snarkjs

# Set environment variables
ENV FLASK_APP=app.py
ENV FLASK_ENV=development
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

EXPOSE 5000

# Run Flask with reloader enabled
CMD ["flask", "run", "--host=0.0.0.0", "--port=5000", "--debug"]
